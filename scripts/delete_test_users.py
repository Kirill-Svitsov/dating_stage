#!/usr/bin/env python3
"""
Скрипт для удаления тестовых пользователей и всех связанных данных.
Запуск: docker exec -it dating_api python scripts/delete_test_users.py
"""

import asyncio
import sys

sys.path.insert(0, "/app")

from sqlalchemy import delete, select  # noqa
from sqlalchemy.ext.asyncio import AsyncSession  # noqa

from db.session import AsyncSessionLocal  # noqa
from models.chat import Chat  # noqa
from models.feed_action import FeedAction  # noqa
from models.match import Match  # noqa
from models.message import Message  # noqa
from models.payment import Payment  # noqa
from models.user import User  # noqa
from models.user_profile import ProfilePhoto, UserProfile  # noqa

# Список email тестовых пользователей (обновлён, соответствует create)
TEST_EMAILS = [
    "test_female_verified_with_matches@example.com",
    "test_female_verified_no_matches@example.com",
    "test_female_not_verified@example.com",
    "test_female_verified_no_subscription@example.com",
    "test_male_verified_with_matches@example.com",  # ← исправлено
    "test_male_verified_no_matches@example.com",
    "test_male_not_verified@example.com",
    "test_male_verified_no_subscription@example.com",
    "test_male_approved_after_call@example.com",
    "test_male_waiting_approval@example.com",
]


async def main():
    """Основная функция"""
    print("\n" + "=" * 80)
    print("ЗАПУСК СКРИПТА УДАЛЕНИЯ ТЕСТОВЫХ ПОЛЬЗОВАТЕЛЕЙ")
    print("=" * 80 + "\n")

    async with AsyncSessionLocal() as db:
        # Получаем ID пользователей для удаления
        result = await db.execute(select(User).where(User.email.in_(TEST_EMAILS)))
        users = result.scalars().all()
        user_ids = [u.id for u in users]

        if not user_ids:
            print("Тестовые пользователи не найдены")
            return

        print(f"Найдено пользователей для удаления: {len(users)}\n")

        # Выводим список удаляемых пользователей
        for user in users:
            # Определяем, был ли у пользователя мэтч (по флагу в email или отдельно)
            has_match = "with_matches" in user.email
            print(
                f"   - {user.email} (ID:{user.id}, пол: "
                f"{'female' if user.gender == 'female' else 'male'}, мэтч: {has_match})"
            )
        print()

        # Шаг 1: Удаляем сообщения
        print("ШАГ 1: Удаление сообщений...")
        result = await db.execute(
            select(Message)
            .join(Chat)
            .join(Match)
            .where((Match.user1_id.in_(user_ids)) | (Match.user2_id.in_(user_ids)))
        )
        messages = result.scalars().all()
        for msg in messages:
            await db.delete(msg)
        await db.commit()
        print(f"   Удалено сообщений: {len(messages)}")

        # Шаг 2: Удаляем чаты
        print("ШАГ 2: Удаление чатов...")
        result = await db.execute(
            select(Chat)
            .join(Match)
            .where((Match.user1_id.in_(user_ids)) | (Match.user2_id.in_(user_ids)))
        )
        chats = result.scalars().all()
        for chat in chats:
            await db.delete(chat)
        await db.commit()
        print(f"   Удалено чатов: {len(chats)}")

        # Шаг 3: Удаляем мэтчи
        print("ШАГ 3: Удаление мэтчей...")
        result = await db.execute(
            select(Match).where((Match.user1_id.in_(user_ids)) | (Match.user2_id.in_(user_ids)))
        )
        matches = result.scalars().all()
        for match in matches:
            await db.delete(match)
        await db.commit()
        print(f"   Удалено мэтчей: {len(matches)}")

        # Шаг 4: Удаляем действия в ленте
        print("ШАГ 4: Удаление действий в ленте...")
        result = await db.execute(
            select(FeedAction).where(
                (FeedAction.user_id.in_(user_ids)) | (FeedAction.target_id.in_(user_ids))
            )
        )
        feed_actions = result.scalars().all()
        for action in feed_actions:
            await db.delete(action)
        await db.commit()
        print(f"   Удалено действий в ленте: {len(feed_actions)}")

        # Шаг 5: Удаляем фото профилей
        print("ШАГ 5: Удаление фото профилей...")
        result = await db.execute(
            select(ProfilePhoto).join(UserProfile).where(UserProfile.user_id.in_(user_ids))
        )
        photos = result.scalars().all()
        for photo in photos:
            await db.delete(photo)
        await db.commit()
        print(f"   Удалено фото: {len(photos)}")

        # Шаг 6: Удаляем профили
        print("ШАГ 6: Удаление профилей...")
        result = await db.execute(select(UserProfile).where(UserProfile.user_id.in_(user_ids)))
        profiles = result.scalars().all()
        for profile in profiles:
            await db.delete(profile)
        await db.commit()
        print(f"   Удалено профилей: {len(profiles)}")

        # Шаг 7: Удаляем платежи
        print("ШАГ 7: Удаление платежей...")
        result = await db.execute(select(Payment).where(Payment.user_id.in_(user_ids)))
        payments = result.scalars().all()
        for payment in payments:
            await db.delete(payment)
        await db.commit()
        print(f"   Удалено платежей: {len(payments)}")

        # Шаг 8: Удаляем пользователей
        print("ШАГ 8: Удаление пользователей...")
        for user in users:
            await db.delete(user)
        await db.commit()
        print(f"   Удалено пользователей: {len(users)}")

        # Итог
        print("\n" + "=" * 80)
        print("ИТОГОВАЯ СТАТИСТИКА УДАЛЕНИЯ")
        print("=" * 80)
        print("\nУдалено:")
        print(f"   ├─ Пользователей: {len(users)}")
        print(f"   ├─ Профилей: {len(profiles)}")
        print(f"   ├─ Мэтчей: {len(matches)}")
        print(f"   ├─ Чатов: {len(chats)}")
        print(f"   ├─ Сообщений: {len(messages)}")
        print(f"   ├─ Фото: {len(photos)}")
        print(f"   ├─ Платежей: {len(payments)}")
        print(f"   └─ Действий в ленте: {len(feed_actions)}")
        print("\nСкрипт завершён успешно.\n")


if __name__ == "__main__":
    asyncio.run(main())
