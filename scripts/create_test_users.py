#!/usr/bin/env python3
"""
Скрипт для создания тестовых пользователей с разными сценариями.
Запуск: docker exec -it dating_api python scripts/create_test_users.py
"""

import asyncio
import random
import sys
from datetime import datetime, timedelta, timezone
from typing import Optional, Tuple

# Добавляем путь к проекту
sys.path.insert(0, "/app")  # noqa

from sqlalchemy import delete, select  # noqa
from sqlalchemy.ext.asyncio import AsyncSession  # noqa
from sqlalchemy.orm import selectinload  # noqa

from db.session import AsyncSessionLocal  # noqa
from models.chat import Chat  # noqa
from models.match import Match  # noqa
from models.message import Message  # noqa
from models.payment import Payment  # noqa
from models.user import User  # noqa
from models.user_profile import ProfilePhoto, UserProfile  # noqa
from models.user_report import UserReport  # noqa (если нужно очищать)
from services.auth import password_service  # noqa

# Константы
TEST_PASSWORD = "Test123!"
TEST_PASSWORD_HASH = password_service.hash_password(TEST_PASSWORD)

# Админ
ADMIN_EMAIL = "admin@example.com"
ADMIN_PASSWORD = "Admin123!"
ADMIN_PASSWORD_HASH = password_service.hash_password(ADMIN_PASSWORD)

# Говорящие email для разных сценариев
TEST_USERS = [
    # Женщины
    {
        "email": "test_female_verified_with_matches@example.com",
        "gender": "female",
        "verified": True,
        "subscription": True,
        "with_matches": True,
        "name": "Верифицированная",
        "surname": "Девушка",
    },
    {
        "email": "test_female_verified_no_matches@example.com",
        "gender": "female",
        "verified": True,
        "subscription": True,
        "with_matches": False,
        "name": "Верифицированная",
        "surname": "БезМэтчей",
    },
    {
        "email": "test_female_not_verified@example.com",
        "gender": "female",
        "verified": False,
        "subscription": False,
        "with_matches": False,
        "name": "Неверифицированная",
        "surname": "Девушка",
    },
    {
        "email": "test_female_verified_no_subscription@example.com",
        "gender": "female",
        "verified": True,
        "subscription": False,
        "with_matches": True,
        "name": "БезПодписки",
        "surname": "Девушка",
    },
    # Мужчины
    {
        "email": "test_male_verified_with_matches@example.com",
        "gender": "male",
        "verified": True,
        "subscription": True,
        "with_matches": True,
        "name": "Верифицированный",
        "surname": "Мужчина",
    },
    {
        "email": "test_male_verified_no_matches@example.com",
        "gender": "male",
        "verified": True,
        "subscription": True,
        "with_matches": False,
        "name": "Верифицированный",
        "surname": "БезМэтчей",
    },
    {
        "email": "test_male_not_verified@example.com",
        "gender": "male",
        "verified": False,
        "subscription": False,
        "with_matches": False,
        "name": "Неверифицированный",
        "surname": "Мужчина",
    },
    {
        "email": "test_male_verified_no_subscription@example.com",
        "gender": "male",
        "verified": True,
        "subscription": False,
        "with_matches": True,
        "name": "БезПодписки",
        "surname": "Мужчина",
    },
    {
        "email": "test_male_approved_after_call@example.com",
        "gender": "male",
        "verified": True,
        "subscription": True,
        "with_matches": True,
        "name": "ПослеСозвона",
        "surname": "Мужчина",
        "approval_status": "approved",
    },
    {
        "email": "test_male_waiting_approval@example.com",
        "gender": "male",
        "verified": False,
        "subscription": False,
        "with_matches": False,
        "name": "Ожидает",
        "surname": "Апрува",
        "approval_status": "waiting_approval",
    },
]


def generate_profile_data(gender: str, name: str, surname: str, idx: int) -> dict:
    """Генерирует данные профиля"""
    if gender == "female":
        return {
            "first_name": f"{name} {idx}" if idx else name,
            "age": random.randint(22, 35),
            "height": random.randint(160, 175),
            "hair_color": random.choice(["блондинка", "брюнетка", "шатенка", "рыжая"]),
            "body_type": random.choice(["стройное", "спортивное", "среднее", "пышное"]),
            "city": random.choice(["Москва", "Санкт-Петербург", "Казань", "Сочи", "Новосибирск"]),
            "other_location": random.choice(["", "Санкт-Петербург", "Краснодар"]),
            "future_locations": random.sample(
                ["Москва", "СПб", "Сочи", "Казань", "Калининград"], random.randint(1, 3)
            ),
            "languages": ["Русский", random.choice(["English", "French", "German", "Spanish"])],
            "profession": random.choice(
                ["Маркетолог", "Дизайнер", "Программист", "Врач", "Учитель", "Архитектор"]
            ),
            "focused_on": random.choice(
                ["Карьера", "Саморазвитие", "Семья", "Путешествия", "Бизнес"]
            ),
            "lifestyle_format": random.choice(
                ["Большой город", "Пригород", "Тихий центр", "За городом"]
            ),
            "women_weekends": random.sample(
                ["природа", "театр", "друзья", "спорт", "путешествия", "дом"], random.randint(2, 4)
            ),
            "women_travel_style": random.sample(
                ["отель", "европа", "экзотика", "активный", "пляж"], random.randint(2, 3)
            ),
            "about_self": f"Привет! Я {name}, люблю жизнь и новые впечатления. "
            f"Ищу интересного собеседника для общения и отношений.",
            "relationship_goal": random.choice(
                ["серьезные отношения", "долгие отношения", "дружба", "посмотрим"]
            ),
            "about_children": random.choice(
                ["хочу детей", "уже есть дети", "не хочу детей", "пока не решила"]
            ),
            "about_pets": random.choice(
                ["люблю кошек", "люблю собак", "у меня есть питомец", "нейтрально"]
            ),
            "attracted_to": random.choice(
                [
                    "Чувство юмора, уверенность",
                    "Ум, забота, амбициозность",
                    "Доброта, щедрость, надежность",
                ]
            ),
            "dealbreakers_text": random.choice(
                ["Курение, агрессия", "Ложь, неуважение, жадность", "Алкоголизм, лень"]
            ),
            "love_languages_receive": random.sample(
                ["время", "слова", "подарки", "помощь", "прикосновения"], random.randint(2, 3)
            ),
            "love_languages_express": random.sample(
                ["время", "слова", "подарки", "помощь", "прикосновения"], random.randint(2, 3)
            ),
            "social_net_links": {
                "telegram": f"@{name.lower()}_{idx}",
                "instagram": f"{name.lower()}_{idx}",
            },
            "voice_message_url": None,
        }
    else:  # male
        return {
            "first_name": f"{name} {idx}" if idx else name,
            "age": random.randint(25, 40),
            "height": random.randint(175, 195),
            "city": random.choice(["Москва", "Санкт-Петербург", "Казань", "Сочи", "Новосибирск"]),
            "other_location": random.choice(["", "Санкт-Петербург", "Краснодар"]),
            "future_locations": random.sample(
                ["Москва", "СПб", "Сочи", "Казань", "Калининград"], random.randint(1, 3)
            ),
            "languages": ["Русский", random.choice(["English", "French", "German", "Spanish"])],
            "profession": random.choice(
                ["Программист", "Инженер", "Менеджер", "Врач", "Юрист", "Предприниматель"]
            ),
            "focused_on": random.choice(
                ["Бизнес", "Карьера", "Спорт", "Саморазвитие", "Путешествия"]
            ),
            "lifestyle_format": random.choice(
                ["Активный", "Размеренный", "По графику", "Свободный"]
            ),
            "men_weekends": random.choice(
                [
                    "Люблю проводить время на природе",
                    "Встречи с друзьями, спорт",
                    "Путешествия, новые места",
                ]
            ),
            "men_travel_style": random.choice(
                ["Экспедиции и приключения", "Пляжный отдых, отели", "Города, экскурсии"]
            ),
            "men_cultural_taste": random.choice(
                ["Люблю театр и джаз", "Кино, выставки, концерты", "Книги, искусство"]
            ),
            "about_self": f"Меня зовут {name}, увлекаюсь спортом и технологиями. "
            f"Ищу девушку для серьезных отношений.",
            "relationship_goal": random.choice(
                ["хочу семью", "серьезные отношения", "долгие отношения", "посмотрим"]
            ),
            "about_children": random.choice(["хочу детей", "уже есть дети", "не хочу детей"]),
            "about_pets": random.choice(
                ["люблю собак", "у меня есть кот", "нейтрально", "аллергия"]
            ),
            "attracted_to": random.choice(
                [
                    "Ум, чувство юмора, забота",
                    "Доброта, честность, оптимизм",
                    "Амбициозность, уверенность",
                ]
            ),
            "dealbreakers_text": random.choice(
                ["Вредные привычки", "Ложь, неуважение", "Агрессия, жадность"]
            ),
            "spirituality": random.choice(["Агностик", "Атеист", "Верующий", "Интересуюсь"]),
            "communication_limits": random.choice(["Нет ограничений", "Уважение личных границ"]),
            "privacy_preference": random.choice(["Открыт к фото", "Неважно", "Другое"]),
            "love_languages_receive": random.sample(
                ["время", "слова", "подарки", "помощь", "прикосновения"], random.randint(2, 3)
            ),
            "love_languages_express": random.sample(
                ["время", "слова", "подарки", "помощь", "прикосновения"], random.randint(2, 3)
            ),
            "social_net_links": {"telegram": f"@{name.lower()}_{idx}"},
            "voice_message_url": None,
        }


async def create_admin(db: AsyncSession) -> Optional[User]:
    """Создаёт администратора"""
    # Проверяем, существует ли уже админ
    existing = await db.execute(select(User).where(User.email == ADMIN_EMAIL))
    if existing.scalar_one_or_none():
        print(f"Администратор {ADMIN_EMAIL} уже существует, пропускаем")
        return None

    admin = User(
        email=ADMIN_EMAIL,
        username="admin",
        gender="male",
        password_hash=ADMIN_PASSWORD_HASH,
        first_name="Admin",
        is_active=True,
        email_verified=True,
        is_verified=True,
        is_banned=False,
        is_premium=True,
        is_admin=True,
        role="admin",
        language="ru",
        verification_status="approved",
        subscription_status="active",
        subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=365),
    )
    db.add(admin)
    await db.flush()

    # Создаём профиль админа
    profile = UserProfile(
        user_id=admin.id,
        first_name="Admin",
        age=30,
        height=180,
        city="Moscow",
        is_complete=True,
        completion_percentage=100,
        is_photos_public=True,
    )
    db.add(profile)

    print(f"Создан администратор ID:{admin.id}")
    print(f"   ├─ Логин: {ADMIN_EMAIL}")
    print(f"   ├─ Пароль: {ADMIN_PASSWORD}")
    print("   └─ Имя: Admin")

    return admin


async def create_user(
    db: AsyncSession, user_data: dict, idx: int
) -> Tuple[User, UserProfile, bool]:
    """Создаёт одного пользователя"""
    profile_info = generate_profile_data(
        user_data["gender"], user_data["name"], user_data["surname"], idx
    )

    # Создаём пользователя
    user = User(
        email=user_data["email"],
        username=(
            f"{user_data['name'].lower()}_{user_data['surname'].lower()}_{idx}"
            if idx
            else f"{user_data['name'].lower()}_{user_data['surname'].lower()}"
        ),
        gender=user_data["gender"],
        password_hash=TEST_PASSWORD_HASH,
        first_name=profile_info["first_name"],
        is_active=True,
        email_verified=True,
        is_verified=user_data["verified"],
        is_banned=False,
        is_premium=user_data["subscription"],
        role="user",
        language="ru",
        verification_status="approved" if user_data["verified"] else "not_started",
        subscription_status="active" if user_data["subscription"] else "inactive",
    )

    if user_data["subscription"]:
        user.subscription_expires_at = datetime.now(timezone.utc) + timedelta(days=30)
        user.subscription_plan = "monthly"
        user.subscription_started_at = datetime.now(timezone.utc)

    db.add(user)
    await db.flush()

    # Создаём профиль
    profile = UserProfile(
        user_id=user.id,
        **profile_info,
        is_complete=True,
        completion_percentage=100,
        is_photos_public=True,
        male_approval_status=user_data.get(
            "approval_status", "approved" if user_data["verified"] else "pending_payment"
        ),
    )

    db.add(profile)
    await db.flush()

    return user, profile, user_data["subscription"]


async def create_match_and_chat(db: AsyncSession, user1_id: int, user2_id: int) -> Optional[Match]:
    """Создаёт мэтч и чат между двумя пользователями"""
    # Проверяем, не существует ли уже мэтча
    user1_id, user2_id = sorted([user1_id, user2_id])
    existing = await db.execute(
        select(Match).where(Match.user1_id == user1_id, Match.user2_id == user2_id)
    )
    if existing.scalar_one_or_none():
        return None

    # Создаём мэтч
    match = Match(
        user1_id=user1_id,
        user2_id=user2_id,
        initiated_by=user1_id,
        status="accepted",
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        accepted_at=datetime.now(timezone.utc),
        is_active=True,
        ai_status="approved",
        ai_score=random.uniform(0.7, 0.95),
    )
    db.add(match)
    await db.flush()

    # Создаём чат
    chat = Chat(
        match_id=match.id,
        created_at=datetime.now(timezone.utc),
        is_active=True,
    )
    db.add(chat)
    await db.flush()

    return match


async def create_test_messages(db: AsyncSession, chat_id: int, user1_id: int, user2_id: int):
    """Создаёт тестовые сообщения в чате"""
    messages = [
        {
            "sender_id": user1_id,
            "text": "Привет! Как дела?",
            "created_at": datetime.now(timezone.utc) - timedelta(hours=2),
        },
        {
            "sender_id": user2_id,
            "text": "Привет! Всё отлично, а у тебя?",
            "created_at": datetime.now(timezone.utc) - timedelta(hours=1, minutes=50),
        },
        {
            "sender_id": user1_id,
            "text": "Тоже хорошо! Чем занимаешься?",
            "created_at": datetime.now(timezone.utc) - timedelta(hours=1, minutes=40),
        },
        {
            "sender_id": user2_id,
            "text": "Работаю, а ты?",
            "created_at": datetime.now(timezone.utc) - timedelta(hours=1, minutes=30),
        },
        {
            "sender_id": user1_id,
            "text": "Отдыхаю после работы",
            "created_at": datetime.now(timezone.utc) - timedelta(hours=1),
        },
    ]

    for msg in messages:
        message = Message(
            chat_id=chat_id,
            sender_id=msg["sender_id"],
            message_type="text",
            text=msg["text"],
            created_at=msg["created_at"],
            is_read=True,
            is_delivered=True,
        )
        db.add(message)

    await db.flush()


async def create_subscription_payment(db: AsyncSession, user_id: int):
    """Создаёт запись об оплате подписки"""
    payment = Payment(
        user_id=user_id,
        amount=1000,
        currency="RUB",
        payment_type="subscription",
        status="success",
        provider="test",
        created_at=datetime.now(timezone.utc),
        paid_at=datetime.now(timezone.utc),
        payment_metadata={"plan": "monthly", "test": True},
    )
    db.add(payment)
    await db.flush()


async def main():
    """Основная функция"""
    print("\n" + "=" * 80)
    print("ЗАПУСК СКРИПТА СОЗДАНИЯ ТЕСТОВЫХ ПОЛЬЗОВАТЕЛЕЙ")
    print("=" * 80 + "\n")

    async with AsyncSessionLocal() as db:
        created_users = []
        created_matches = []

        # Шаг 1: Создаём администратора
        print("ШАГ 0: Создание администратора\n")
        await create_admin(db)
        await db.commit()
        print()

        # Шаг 2: Создаём пользователей
        print("ШАГ 1: Создание пользователей\n")

        for idx, user_data in enumerate(TEST_USERS):
            # Проверяем, существует ли пользователь
            existing = await db.execute(select(User).where(User.email == user_data["email"]))
            if existing.scalar_one_or_none():
                print(f"Пользователь {user_data['email']} уже существует, пропускаем")
                continue

            user, profile, has_subscription = await create_user(db, user_data, idx)
            created_users.append(
                {
                    "id": user.id,
                    "email": user.email,
                    "username": user.username,
                    "gender": user.gender,
                    "verified": user.is_verified,
                    "subscription": has_subscription,
                    "with_matches": user_data["with_matches"],
                    "approval_status": getattr(profile, "male_approval_status", None),
                }
            )

            if has_subscription:
                await create_subscription_payment(db, user.id)

            # Логируем
            status_parts = []
            if user.is_verified:
                status_parts.append("верифицирован")
            else:
                status_parts.append("не верифицирован")

            if has_subscription:
                status_parts.append("подписка активна")
            else:
                status_parts.append("без подписки")

            if user.gender == "male" and hasattr(profile, "male_approval_status"):
                status_parts.append(f"апрув: {profile.male_approval_status}")

            # Добавляем информацию о мэтче
            match_status = (
                "БУДЕТ МЭТЧ"
                if user_data["with_matches"]
                and user_data["verified"]
                and (user_data["subscription"] or user_data["gender"] == "female")
                else "БЕЗ МЭТЧА"
            )
            if (
                user_data["gender"] == "female"
                and user_data["with_matches"]
                and not user_data["subscription"]
            ):
                match_status = "БУДЕТ МЭТЧ (без подписки)"

            print(f"Создан пользователь ID:{user.id}")
            print(f"   ├─ Логин: {user.email}")
            print(f"   ├─ Пароль: {TEST_PASSWORD}")
            print(f"   ├─ Имя: {profile.first_name}")
            print(f"   ├─ Пол: {'Женщина' if user.gender == 'female' else 'Мужчина'}")
            print(f"   ├─ Статусы: {', '.join(status_parts)}")
            print(f"   └─ Мэтч: {match_status}")
            print()

        await db.commit()

        # Шаг 3: Создаём мэтчи между пользователями
        print("ШАГ 2: Создание мэтчей\n")

        # Собираем ID женщин и мужчин, у которых должны быть мэтчи
        females_for_matches = [
            u
            for u in created_users
            if u["gender"] == "female" and u["verified"] and u["with_matches"]
        ]
        males_for_matches = [
            u
            for u in created_users
            if u["gender"] == "male" and u["verified"] and u["subscription"] and u["with_matches"]
        ]

        # Создаём пары
        match_pairs = []
        for i, female in enumerate(females_for_matches):
            if i < len(males_for_matches):
                match_pairs.append((female["id"], males_for_matches[i]["id"]))

        for user1_id, user2_id in match_pairs:
            match = await create_match_and_chat(db, user1_id, user2_id)
            if match:
                # Получаем чат
                chat_result = await db.execute(select(Chat).where(Chat.match_id == match.id))
                chat = chat_result.scalar_one_or_none()

                if chat:
                    await create_test_messages(db, chat.id, user1_id, user2_id)

                created_matches.append(match)

                user1 = next(u for u in created_users if u["id"] == user1_id)
                user2 = next(u for u in created_users if u["id"] == user2_id)

                print(f"Создан мэтч ID:{match.id}")
                print(f"   ├─ Женщина: {user1['email']} (ID:{user1_id})")
                print(f"   └─ Мужчина: {user2['email']} (ID:{user2_id})")
                print()

        await db.commit()

        # Шаг 4: Итог
        print("=" * 80)
        print("ИТОГОВАЯ СТАТИСТИКА")
        print("=" * 80)
        print(f"\nСоздано пользователей: {len(created_users)}")
        print(f"   ├─ Женщин: {len([u for u in created_users if u['gender'] == 'female'])}")
        print(f"   ├─ Мужчин: {len([u for u in created_users if u['gender'] == 'male'])}")
        print(f"   ├─ Верифицированных: {len([u for u in created_users if u['verified']])}")
        print(
            f"   ├─ Не верифицированных: {len([u for u in created_users if not u['verified']])}"
        )
        print(f"   ├─ С подпиской: {len([u for u in created_users if u['subscription']])}")
        print(f"   └─ Без подписки: {len([u for u in created_users if not u['subscription']])}")
        print(f"\nСоздано мэтчей: {len(created_matches)}")
        print("\nСкрипт завершён успешно.\n")


if __name__ == "__main__":
    asyncio.run(main())
