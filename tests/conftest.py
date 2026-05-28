"""Конфигурация и фикстуры для тестов.
Запуск: make test-all
С покрытием: make test-cov
"""

import hashlib
from datetime import datetime, timezone
from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool
from starlette import status

from db.base import Base
from db.session import get_db
from main import app
from models import User

from .constants import (
    AUTH_LOGIN,
    AUTH_REGISTER,
    FEMALE_PROFILE_DATA,
    MALE_PROFILE_DATA,
    TEST_DATABASE_URL,
    TEST_PASSWORD,
    USERS_ME_PROFILE_FULL,
)


@pytest.fixture(scope="function")
async def engine():
    engine = create_async_engine(
        TEST_DATABASE_URL,
        echo=False,
        poolclass=NullPool,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest.fixture(scope="function", autouse=True)
def mock_redis_services():
    from models.user import User

    async def mock_verify_code(db, email: str, code: str):
        user = AsyncMock(spec=User)
        user.id = 1
        user.email = email
        user.email_verified = True
        user.is_active = True
        return user

    async def mock_verify_password_reset_code(email: str, code: str) -> bool:
        return True

    async def mock_delete_password_reset_code(email: str) -> None:
        pass

    with patch("core.email.check_rate_limits", new_callable=AsyncMock) as mock_limits:
        mock_limits.return_value = {"allowed": True, "resend_ttl": 0}
        with patch("services.verification.VerificationService.send_code", new_callable=AsyncMock):
            with patch(
                "services.verification.VerificationService.verify_code",
                side_effect=mock_verify_code,
            ):
                with patch(
                    "services.verification.VerificationService.send_password_reset_code",
                    new_callable=AsyncMock,
                ):
                    with patch(
                        "services.verification.VerificationService.verify_password_reset_code",
                        side_effect=mock_verify_password_reset_code,
                    ):
                        with patch(
                            "services.verification.VerificationService.delete_password_reset_code",
                            side_effect=mock_delete_password_reset_code,
                        ):
                            yield


@pytest.fixture(scope="function")
async def db_session(engine):
    async_session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    session = async_session()
    try:
        yield session
    finally:
        await session.close()


@pytest.fixture(scope="function")
async def client(db_session):
    async def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()


async def create_test_user(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
    gender: str = "female",
    phone: str = None,
) -> dict:
    if phone is None:
        phone_hash = hashlib.md5(email.encode()).hexdigest()[:10]
        phone = f"+7999{phone_hash}"

    register_data = {
        "email": email,
        "password": password,
        "confirm_password": password,
        "gender": gender,
        "phone": phone,
    }
    resp = await client.post(AUTH_REGISTER, json=register_data)
    assert resp.status_code == status.HTTP_201_CREATED, f"Failed to create user: {resp.text}"

    user_data = {
        "email": email,
        "password": password,
        "gender": gender,
        "user_id": resp.json()["user_id"],
        "phone": phone,
    }

    await verify_user_by_email(email)

    return user_data


async def verify_user_by_email(email: str):
    engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
    async with engine.begin() as conn:
        stmt = (
            update(User)
            .where(User.email == email)
            .values(
                is_active=True,
                email_verified=True,
                email_verified_at=datetime.now(timezone.utc),
                is_verified=True,
                verification_status="approved",
            )
        )
        await conn.execute(stmt)
    await engine.dispose()


async def login_user(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
) -> str:
    resp = await client.post(
        AUTH_LOGIN,
        json={"login": email, "password": password},
    )
    assert resp.status_code == status.HTTP_200_OK, f"Failed to login: {resp.text}"
    return resp.json()["access_token"]


async def create_full_profile(
    client: AsyncClient,
    token: str,
    gender: str = "female",
) -> None:
    profile_data = FEMALE_PROFILE_DATA if gender == "female" else MALE_PROFILE_DATA
    resp = await client.post(
        USERS_ME_PROFILE_FULL,
        json=profile_data,
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == status.HTTP_200_OK, f"Failed to create profile: {resp.text}"
    email = profile_data.get("email", "test@example.com")
    await verify_user_by_email(email)


async def upload_photos(
    client: AsyncClient,
    token: str,
    photo_count: int = 2,
) -> list:
    uploaded_photos = []
    for i in range(photo_count):
        resp = await client.post(
            "/api/v1/users/me/photos",
            headers={"Authorization": f"Bearer {token}"},
            json={"url": f"https://picsum.photos/200/300?random={i}", "order": i},
        )
        if resp.status_code in (201, 200):
            uploaded_photos.append(resp.json())
        else:
            import io

            files = {"photo": ("test.jpg", io.BytesIO(b"fake image data"), "image/jpeg")}
            resp = await client.post(
                "/api/v1/users/me/photos",
                headers={"Authorization": f"Bearer {token}"},
                files=files,
                data={"order": i},
            )
            if resp.status_code in (201, 200):
                uploaded_photos.append(resp.json())
    return uploaded_photos


async def create_full_profile_with_photos(
    client: AsyncClient,
    token: str,
    gender: str = "female",
) -> None:
    await create_full_profile(client, token, gender)
    await upload_photos(client, token, photo_count=2)


async def create_admin_user(
    client: AsyncClient,
    email: str,
    password: str = TEST_PASSWORD,
) -> dict:
    user_data = await create_test_user(client, email, password, gender="male")
    engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
    async with engine.begin() as conn:
        stmt = (
            update(User)
            .where(User.email == email)
            .values(is_admin=True, role="admin", is_verified=True, verification_status="approved")
        )
        await conn.execute(stmt)
    await engine.dispose()
    return user_data


# Добавьте в конец файла tests/conftest.py


async def create_test_males(
    client: AsyncClient,
    count: int = 10,
    with_subscription: bool = True,
    with_verified: bool = True,
    base_email: str = "test_male",
) -> list:
    """
    Создаёт нескольких тестовых мужчин для ленты.

    Args:
        client: HTTP клиент
        count: количество мужчин
        with_subscription: есть ли подписка
        with_verified: верифицирован ли
        base_email: базовый email для генерации

    Returns:
        list: список созданных пользователей
    """
    from datetime import datetime, timedelta, timezone

    from sqlalchemy import update

    from models.user import User

    males = []
    for i in range(count):
        email = f"{base_email}_{i}@example.com"
        male = await create_test_user(client, email, gender="male")

        # Даём подписку если нужно
        if with_subscription:
            engine = create_async_engine(TEST_DATABASE_URL, echo=False, poolclass=NullPool)
            async with engine.begin() as conn:
                stmt = (
                    update(User)
                    .where(User.email == email)
                    .values(
                        is_premium=True,
                        subscription_status="active",
                        subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                    )
                )
                await conn.execute(stmt)
            await engine.dispose()

        males.append(male)

    return males


@pytest.fixture(scope="function")
async def test_males_10(client):
    """Фикстура: 10 тестовых мужчин для ленты"""
    males = await create_test_males(client, count=10, with_subscription=True)
    return males


@pytest.fixture(scope="function")
async def test_males_5(client):
    """Фикстура: 5 тестовых мужчин для ленты"""
    males = await create_test_males(client, count=5, with_subscription=True)
    return males


async def create_match_between_users(
    db_session: AsyncSession,
    woman_id: int,
    man_id: int,
    status: str = "pending",
    initiated_by_woman: bool = True,
) -> dict:
    """
    Создаёт мэтч между женщиной и мужчиной.

    Args:
        db_session: сессия БД
        woman_id: ID женщины
        man_id: ID мужчины
        status: статус мэтча (pending, accepted, rejected)
        initiated_by_woman: инициирован ли женщиной

    Returns:
        dict: информация о созданном мэтче
    """
    from datetime import datetime, timedelta, timezone

    from models.match import Match

    user1_id = min(woman_id, man_id)
    user2_id = max(woman_id, man_id)
    initiated_by = woman_id if initiated_by_woman else man_id

    match = Match(
        user1_id=user1_id,
        user2_id=user2_id,
        initiated_by=initiated_by,
        status=status,
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
        is_active=True,
        ai_status="approved" if status == "pending" else None,
        ai_score=0.85 if status == "pending" else None,
    )

    if status == "accepted":
        match.accepted_at = datetime.now(timezone.utc)

    db_session.add(match)
    await db_session.commit()

    return {
        "match_id": match.id,
        "status": match.status,
        "man_id": man_id,
        "woman_id": woman_id,
    }
