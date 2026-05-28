"""Тесты CRUD операций с пользователями.
Запуск: make test-file FILE=tests/test_crud_users.py
"""

import pytest
from sqlalchemy import select

from db.crud import users as users_crud
from models import User

from .conftest import create_test_user, verify_user_by_email

pytestmark = pytest.mark.asyncio


class TestUserCRUD:
    """Тесты CRUD операций с пользователями"""

    async def test_get_user_by_id_success(self, client, db_session):
        """Успешное получение пользователя по ID."""
        user_data = await create_test_user(client, "get_by_id@example.com")
        await verify_user_by_email("get_by_id@example.com")

        result = await users_crud.get_user_by_id(db_session, user_data["user_id"])
        assert result is not None
        assert result.id == user_data["user_id"]
        assert result.email == "get_by_id@example.com"

    async def test_get_user_by_id_not_found(self, db_session):
        """Получение несуществующего пользователя."""
        result = await users_crud.get_user_by_id(db_session, 99999)
        assert result is None

    async def test_get_user_by_email_success(self, client, db_session):
        """Успешное получение пользователя по email."""
        await create_test_user(client, "get_by_email@example.com")
        await verify_user_by_email("get_by_email@example.com")

        result = await users_crud.get_user_by_email(db_session, "get_by_email@example.com")
        assert result is not None
        assert result.email == "get_by_email@example.com"

    async def test_get_user_by_email_not_found(self, db_session):
        """Получение пользователя по несуществующему email."""
        result = await users_crud.get_user_by_email(db_session, "nonexistent@example.com")
        assert result is None

    async def test_update_last_seen(self, client, db_session):
        """Обновление времени последнего визита."""
        user_data = await create_test_user(client, "last_seen@example.com")
        await verify_user_by_email("last_seen@example.com")

        await users_crud.update_last_seen(db_session, user_data["user_id"])

        result = await users_crud.get_user_by_id(db_session, user_data["user_id"])
        assert result.last_seen is not None

    async def test_activate_user(self, client, db_session):
        """Активация пользователя."""
        user_data = await create_test_user(client, "activate_crud@example.com")
        await verify_user_by_email("activate_crud@example.com")

        result = await users_crud.activate_user(db_session, user_data["user_id"])
        assert result is not None
        assert result.is_active is True
        assert result.email_verified is True

    async def test_deactivate_user(self, client, db_session):
        """Деактивация пользователя."""
        user_data = await create_test_user(client, "deactivate_crud@example.com")
        await verify_user_by_email("deactivate_crud@example.com")

        result = await users_crud.deactivate_user(db_session, user_data["user_id"])
        assert result is not None
        assert result.is_active is False

    async def test_soft_delete_user(self, client, db_session):
        """Мягкое удаление (бан) пользователя."""
        user_data = await create_test_user(client, "soft_delete@example.com")
        await verify_user_by_email("soft_delete@example.com")

        result = await users_crud.soft_delete_user(db_session, user_data["user_id"])
        assert result is True

        user = await users_crud.get_user_by_id(db_session, user_data["user_id"])
        assert user.is_active is False
        assert user.is_banned is True

    async def test_get_verified_females(self, client, db_session):
        """Получение верифицированных девушек для ленты."""
        female = await create_test_user(client, "verified_female@example.com", gender="female")
        await verify_user_by_email("verified_female@example.com")

        stmt = select(User).where(User.id == female["user_id"])
        result = await db_session.execute(stmt)
        user = result.scalar_one()
        user.is_verified = True
        await db_session.commit()

        females = await users_crud.get_verified_females(db_session)
        assert len(females) >= 1

    async def test_get_verified_males(self, client, db_session):
        """Получение верифицированных мужчин для ленты."""
        male = await create_test_user(client, "verified_male@example.com", gender="male")
        await verify_user_by_email("verified_male@example.com")

        stmt = select(User).where(User.id == male["user_id"])
        result = await db_session.execute(stmt)
        user = result.scalar_one()
        user.is_verified = True
        await db_session.commit()

        males = await users_crud.get_verified_males(db_session)
        assert len(males) >= 1

    async def test_verify_user_manually(self, client, db_session):
        """Ручная верификация пользователя админом."""
        user_data = await create_test_user(client, "manual_verify@example.com")
        await verify_user_by_email("manual_verify@example.com")

        result = await users_crud.verify_user_manually(db_session, user_data["user_id"], 999)
        assert result is not None
        assert result.is_verified is True
        assert result.verification_status == "approved"
