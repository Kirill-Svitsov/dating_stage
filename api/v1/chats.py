from datetime import datetime, timezone
from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from api.v1.deps import (
    PhotoVisibility,
    get_chat_with_permission,
    get_db,
    get_interlocutor_from_chat,
    get_photo_visibility,
    require_verified,
)
from db.crud import chat as chat_crud
from db.crud import message as message_crud
from models import ProfilePhoto, UserProfile
from models.chat import Chat
from models.match import Match
from models.message import Message
from models.user import User
from schemas.chat import (
    ChatDetailResponse,
    ChatPreviewResponse,
    MarkReadRequest,
    MessageCreate,
    MessageListResponse,
    MessageResponse,
)
from schemas.common import MarkReadResponse, UnreadTotalResponse
from services.image_processor import image_processor
from services.ws_manager import manager

router = APIRouter(prefix="/chats", tags=["Chats"])


# === СПИСОК ЧАТОВ ===
@router.get("/", response_model=List[ChatPreviewResponse])
async def get_chats(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить список всех чатов пользователя"""
    chats, total = await chat_crud.get_user_chats(db, current_user.id, skip, limit)

    if not chats:
        return []

    # === ПРЕДЗАГРУЗКА ДАННЫХ ===

    # 1. Собираем ID матчей и чатов
    match_ids = {chat.match_id for chat in chats}
    chat_ids = [chat.id for chat in chats]

    # 2. Загружаем матчи
    matches_result = await db.execute(select(Match).where(Match.id.in_(match_ids)))
    matches_map = {m.id: m for m in matches_result.scalars()}

    # 3. Определяем ID собеседников
    interlocutor_ids = set()
    for chat in chats:
        match = matches_map.get(chat.match_id)
        if match:
            other_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
            interlocutor_ids.add(other_id)

    # 4. Загружаем пользователей
    users_result = await db.execute(select(User).where(User.id.in_(interlocutor_ids)))
    users_map = {u.id: u for u in users_result.scalars()}

    # 5. Загружаем профили собеседников
    profiles_result = await db.execute(
        select(UserProfile).where(UserProfile.user_id.in_(interlocutor_ids))
    )
    profiles_map = {p.user_id: p for p in profiles_result.scalars()}

    # 6. Загружаем PRIMARY фото (аватарки)
    profile_ids = [p.id for p in profiles_map.values()]
    if profile_ids:
        photos_result = await db.execute(
            select(ProfilePhoto).where(
                ProfilePhoto.user_profile_id.in_(profile_ids), ProfilePhoto.is_primary == True
            )
        )
        primary_photos = {p.user_profile_id: p.url for p in photos_result.scalars()}
    else:
        primary_photos = {}

    # 7. Загружаем непрочитанные сообщения
    if chat_ids:
        unread_result = await db.execute(
            select(Message.chat_id, func.count())
            .where(
                Message.chat_id.in_(chat_ids),
                Message.sender_id != current_user.id,
                Message.is_read == False,
            )
            .group_by(Message.chat_id)
        )
        unread_map = {row.chat_id: row.count for row in unread_result.all()}
    else:
        unread_map = {}

    # === ФОРМИРОВАНИЕ ОТВЕТА ===
    result = []
    for chat in chats:
        match = matches_map.get(chat.match_id)
        if not match:
            continue

        interlocutor_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
        interlocutor = users_map.get(interlocutor_id)
        profile = profiles_map.get(interlocutor_id)
        interlocutor_profile = profiles_map.get(interlocutor_id)

        if not interlocutor:
            continue

        avatar_url = primary_photos.get(profile.id) if profile else None
        unread = unread_map.get(chat.id, 0)

        can_see_photos = False
        if current_user.gender == "female" and interlocutor.gender == "male":
            # Если мужчина открыл фото для всех
            if interlocutor_profile and interlocutor_profile.is_photos_public:
                can_see_photos = True
            else:
                # Иначе проверяем, открыл ли он для конкретной женщины
                can_see_photos = chat.photos_unlocked_for_user_id == current_user.id

        # Подменяем аватар на блюр, если фото недоступны
        final_avatar = avatar_url
        if not can_see_photos and avatar_url:
            final_avatar = image_processor.get_blur_url(avatar_url)

        result.append(
            ChatPreviewResponse(
                id=chat.id,
                match_id=chat.match_id,
                interlocutor_id=interlocutor_id,
                interlocutor_name=(
                    profile.first_name if profile else interlocutor.username or "Пользователь"
                ),
                interlocutor_avatar=(
                    final_avatar if (current_user.gender == "male" or can_see_photos) else None
                ),
                last_message=chat.last_message_preview,
                last_message_at=chat.last_message_at,
                unread_count=unread,
                is_active=chat.is_active,
                created_at=chat.created_at,
                photos_available=can_see_photos,
            )
        )

    return result


# === ДЕТАЛИ ЧАТА ===
@router.get("/{chat_id}", response_model=ChatDetailResponse)
async def get_chat(
    chat_id: int,
    chat: Chat = Depends(get_chat_with_permission),
    interlocutor: User = Depends(get_interlocutor_from_chat),
    visibility: PhotoVisibility = Depends(get_photo_visibility),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """
    Получить детальную информацию о чате
    """
    # Загружаем профиль собеседника
    result = await db.execute(
        select(UserProfile, ProfilePhoto.url)
        .outerjoin(
            ProfilePhoto,
            (ProfilePhoto.user_profile_id == UserProfile.id) & (ProfilePhoto.is_primary == True),
        )
        .where(UserProfile.user_id == interlocutor.id)
    )
    profile, avatar_url = result.first() or (None, None)

    can_see_avatar = visibility.can_see_avatar()

    # Подменяем аватар на блюр, если недоступен
    final_avatar = avatar_url
    if not can_see_avatar and avatar_url:
        final_avatar = image_processor.get_blur_url(avatar_url)

    return ChatDetailResponse(
        id=chat.id,
        match_id=chat.match_id,
        created_at=chat.created_at,
        last_message_at=chat.last_message_at,
        is_active=chat.is_active,
        photos_available=visibility.can_see_photos(),
        interlocutor={
            "id": interlocutor.id,
            "first_name": (
                profile.first_name if profile else interlocutor.username or "Пользователь"
            ),
            "avatar_url": final_avatar if can_see_avatar else None,
        },
    )


# === СООБЩЕНИЯ ЧАТА ===
@router.get("/{chat_id}/messages", response_model=MessageListResponse)
async def get_messages(
    chat: Chat = Depends(get_chat_with_permission),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=100),
    before_id: Optional[int] = Query(None),
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить историю сообщений чата"""
    messages, total = await message_crud.get_chat_messages(
        db, chat.id, current_user.id, skip, limit, before_id
    )

    items = []
    for msg in messages:
        items.append(
            MessageResponse(
                id=msg.id,
                chat_id=msg.chat_id,
                sender_id=msg.sender_id,
                message_type=msg.message_type,
                text=msg.text,
                media_url=msg.media_url,
                media_duration=msg.media_duration,
                media_size=msg.media_size,
                is_read=msg.is_read,
                read_at=msg.read_at,
                is_delivered=msg.is_delivered,
                created_at=msg.created_at,
                is_mine=(msg.sender_id == current_user.id),
            )
        )

    return MessageListResponse(
        items=items, total=total, has_more=(len(items) == limit), chat_id=chat.id
    )


# === ОТПРАВКА СООБЩЕНИЯ ===
@router.post("/{chat_id}/messages", response_model=MessageResponse)
async def send_message(
    chat: Chat = Depends(get_chat_with_permission),
    message: MessageCreate = ...,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Отправить сообщение (текст, голос, фото, видео)"""

    # Создаём сообщение в БД
    new_message = await message_crud.create_message(
        db=db,
        chat_id=chat.id,
        sender_id=current_user.id,
        message_type=message.message_type,
        text=message.text,
        media_url=message.media_url,
        media_duration=message.media_duration,
    )

    # Обновляем last_message в чате
    await chat_crud.update_chat_last_message(db, chat.id, new_message)

    # WebSocket-уведомления: отправляем через manager всем подключённым участникам чата
    await manager.broadcast_to_chat(
        chat.id,
        {
            "type": "new_message",
            "message": {
                "id": new_message.id,
                "chat_id": chat.id,
                "sender_id": current_user.id,
                "sender_name": current_user.first_name,
                "message_type": new_message.message_type,
                "text": new_message.text,
                "media_url": new_message.media_url,
                "media_size": new_message.media_size,
                "media_duration": new_message.media_duration,
                "thumbnail_url": new_message.thumbnail_url,
                "created_at": new_message.created_at.isoformat(),
                "is_mine": False,
            },
        },
        exclude_user_id=current_user.id,
    )

    # Отправляем уведомление тем, кто в чате, но не подписан на него сейчас
    match = await db.get(Match, chat.match_id)
    if match:
        recipients = {match.user1_id, match.user2_id} - {current_user.id}
        for recipient_id in recipients:
            subscribed = recipient_id in manager.chat_subscriptions.get(chat.id, set())
            if not subscribed:
                await manager.notify_user(
                    recipient_id,
                    {
                        "type": "notification",
                        "chat_id": chat.id,
                        "sender_name": current_user.first_name,
                        "preview": new_message.text or f"[{new_message.message_type}]",
                        "created_at": new_message.created_at.isoformat(),
                    },
                )

    return MessageResponse(
        id=new_message.id,
        chat_id=new_message.chat_id,
        sender_id=new_message.sender_id,
        message_type=new_message.message_type,
        text=new_message.text,
        media_url=new_message.media_url,
        media_duration=new_message.media_duration,
        media_size=new_message.media_size,
        is_read=new_message.is_read,
        read_at=new_message.read_at,
        is_delivered=new_message.is_delivered,
        created_at=new_message.created_at,
        is_mine=True,
    )


# === ОТМЕТИТЬ ПРОЧИТАННЫМИ ===
@router.post("/{chat_id}/read", response_model=MarkReadResponse)
async def mark_as_read(
    chat: Chat = Depends(get_chat_with_permission),
    request: MarkReadRequest = ...,
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Отметить сообщения в чате как прочитанные"""
    count = await message_crud.mark_messages_as_read(
        db, chat.id, current_user.id, request.up_to_message_id
    )
    # Отправляем уведомление другому участнику чата через WebSocket
    if count > 0:
        # Получаем собеседника
        match = chat.match
        if match:
            recipient_id = match.user2_id if match.user1_id == current_user.id else match.user1_id
            # Уведомляем о прочтении
            await manager.broadcast_to_chat(
                chat.id,
                {
                    "type": "read",
                    "chat_id": chat.id,
                    "user_id": current_user.id,
                    "read_up_to_message_id": request.up_to_message_id,
                    "read_at": datetime.now(timezone.utc).isoformat(),
                },
                exclude_user_id=current_user.id,
            )
            # Также отправляем личное уведомление, если собеседник не в чате
            subscribed = recipient_id in manager.chat_subscriptions.get(chat.id, set())
            if not subscribed:
                await manager.notify_user(
                    recipient_id,
                    {
                        "type": "notification",
                        "chat_id": chat.id,
                        "event": "messages_read",
                        "read_up_to_message_id": request.up_to_message_id,
                    },
                )
    return MarkReadResponse(marked=count, chat_id=chat.id)


# === НЕПРОЧИТАННЫЕ ===
@router.get("/unread/total", response_model=UnreadTotalResponse)
async def get_total_unread(
    current_user: User = Depends(require_verified),
    db: AsyncSession = Depends(get_db),
):
    """Получить общее количество непрочитанных сообщений"""
    counts = await message_crud.get_unread_counts_for_user(db, current_user.id)
    total = sum(item["unread_count"] for item in counts)
    return UnreadTotalResponse(total=total, by_chat=counts)
