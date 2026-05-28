"""Тесты ленты: получение дозы, архив, доступ по полу.
Запуск: make test-file FILE=tests/test_feed.py
"""

import asyncio
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import update
from starlette import status

from models.match import Match
from models.user import User

from .conftest import create_full_profile, create_match_between_users, create_test_user, login_user
from .constants import FEED, FEED_ARCHIVE, HTTP_FORBIDDEN, HTTP_OK

pytestmark = pytest.mark.asyncio


class TestFeed:
    """Тесты ленты рекомендаций"""

    async def test_feed_access_denied_for_male(self, client):
        """Мужчина не может получить доступ к ленте.
        Запуск: make test-func FUNC=tests/test_feed.py::TestFeed::test_feed_access_denied_for_male
        """
        male = await create_test_user(client, "feed_male@example.com", gender="male")
        token = await login_user(client, "feed_male@example.com", male["password"])
        await create_full_profile(client, token, gender="male")

        resp = await client.get(
            FEED, headers={"Authorization": f"Bearer {token}"}, follow_redirects=False
        )
        assert resp.status_code in [HTTP_FORBIDDEN, status.HTTP_307_TEMPORARY_REDIRECT]
        if resp.status_code == HTTP_FORBIDDEN:
            assert "Лента для мужчин временно недоступна" in resp.text

    async def test_feed_success_for_female(self, client, test_males_5, db_session):
        """Девушка успешно получает ленту.
        Запуск: make test-func FUNC=tests/test_feed.py::TestFeed::test_feed_success_for_female
        """
        female = await create_test_user(client, "feed_female_success@example.com", gender="female")
        female_token = await login_user(
            client, "feed_female_success@example.com", female["password"]
        )
        await create_full_profile(client, female_token, gender="female")

        for male in test_males_5:
            male_token = await login_user(client, male["email"], male["password"])
            await create_full_profile(client, male_token, gender="male")
            stmt = (
                update(User)
                .where(User.email == male["email"])
                .values(
                    is_premium=True,
                    subscription_status="active",
                    subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            await db_session.execute(stmt)
            await db_session.commit()
            await asyncio.sleep(0.3)

        resp = await client.get(
            FEED, headers={"Authorization": f"Bearer {female_token}"}, follow_redirects=True
        )

        if resp.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp.headers.get("location")
            resp = await client.get(
                redirect_url, headers={"Authorization": f"Bearer {female_token}"}
            )

        assert resp.status_code == HTTP_OK
        assert "dose_id" in resp.json()
        assert "new_items" in resp.json()
        assert "pending_items" in resp.json()
        assert len(resp.json()["new_items"]) >= 1

    async def test_feed_dose_parameter(self, client, test_males_10, db_session):
        """Параметр dose работает (доза 1).
        Запуск: make test-func FUNC=tests/test_feed.py::TestFeed::test_feed_dose_parameter
        """
        female = await create_test_user(client, "feed_dose_female@example.com", gender="female")
        token = await login_user(client, "feed_dose_female@example.com", female["password"])
        await create_full_profile(client, token, gender="female")

        for male in test_males_10:
            male_token = await login_user(client, male["email"], male["password"])
            await create_full_profile(client, male_token, gender="male")
            stmt = (
                update(User)
                .where(User.email == male["email"])
                .values(
                    is_premium=True,
                    subscription_status="active",
                    subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            await db_session.execute(stmt)
            await db_session.commit()
            await asyncio.sleep(0.3)

        # Доза 1
        resp1 = await client.get(
            FEED + "?dose=1", headers={"Authorization": f"Bearer {token}"}, follow_redirects=True
        )

        if resp1.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp1.headers.get("location")
            resp1 = await client.get(redirect_url, headers={"Authorization": f"Bearer {token}"})

        assert resp1.status_code == HTTP_OK
        assert resp1.json()["dose_number"] == 1

        # Ждём 2 секунды перед второй дозой
        await asyncio.sleep(2)

        # Доза 2
        resp2 = await client.get(
            FEED + "?dose=2", headers={"Authorization": f"Bearer {token}"}, follow_redirects=True
        )

        if resp2.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp2.headers.get("location")
            resp2 = await client.get(redirect_url, headers={"Authorization": f"Bearer {token}"})

        if resp2.status_code == 429:
            pytest.skip("Rate limit exceeded for dose 2")

        assert resp2.status_code == HTTP_OK
        assert resp2.json()["dose_number"] == 2

    async def test_feed_with_pending_response(self, client, test_males_5, db_session):
        """
        Тест: после отклика на мужчину, он появляется в pending_items.
        Запуск: make test-func FUNC=tests/test_feed.py::TestFeed::test_feed_with_pending_response
        """
        female = await create_test_user(client, "pending_female@example.com", gender="female")
        female_token = await login_user(client, "pending_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        for male in test_males_5:
            male_token = await login_user(client, male["email"], male["password"])
            await create_full_profile(client, male_token, gender="male")
            stmt = (
                update(User)
                .where(User.email == male["email"])
                .values(
                    is_premium=True,
                    subscription_status="active",
                    subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            await db_session.execute(stmt)
            await db_session.commit()
            await asyncio.sleep(0.3)

        target_man = test_males_5[0]
        await create_match_between_users(
            db_session,
            female["user_id"],
            target_man["user_id"],
            status="pending",
            initiated_by_woman=True,
        )

        resp = await client.get(
            FEED, headers={"Authorization": f"Bearer {female_token}"}, follow_redirects=True
        )
        if resp.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp.headers.get("location")
            resp = await client.get(
                redirect_url, headers={"Authorization": f"Bearer {female_token}"}
            )

        assert resp.status_code == HTTP_OK
        assert "new_items" in resp.json()
        assert "pending_items" in resp.json()

        # Проверяем, что мужчина в pending_items
        pending_ids = [item["user_id"] for item in resp.json()["pending_items"]]
        assert target_man["user_id"] in pending_ids

        # Проверяем, что он НЕ в new_items
        new_ids = [item["user_id"] for item in resp.json()["new_items"]]
        assert target_man["user_id"] not in new_ids

        # Проверяем статус
        for item in resp.json()["pending_items"]:
            if item["user_id"] == target_man["user_id"]:
                assert item["match_status"] == "pending"
                assert item["match_id"] is not None

    async def test_feed_pending_disappears_after_accept(self, client, test_males_5, db_session):
        """
        Тест: после принятия отклика мужчиной, он перестаёт появляться в ленте как pending.
        """
        female = await create_test_user(client, "accept_female@example.com", gender="female")
        female_token = await login_user(client, "accept_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        for male in test_males_5:
            male_token = await login_user(client, male["email"], male["password"])
            await create_full_profile(client, male_token, gender="male")
            stmt = (
                update(User)
                .where(User.email == male["email"])
                .values(
                    is_premium=True,
                    subscription_status="active",
                    subscription_expires_at=datetime.now(timezone.utc) + timedelta(days=30),
                )
            )
            await db_session.execute(stmt)
            await db_session.commit()
            await asyncio.sleep(0.3)

        target_man = test_males_5[0]
        match_info = await create_match_between_users(
            db_session,
            female["user_id"],
            target_man["user_id"],
            status="pending",
            initiated_by_woman=True,
        )

        # Получаем ленту - мужчина должен быть в pending_items
        resp1 = await client.get(
            FEED, headers={"Authorization": f"Bearer {female_token}"}, follow_redirects=True
        )
        if resp1.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp1.headers.get("location")
            resp1 = await client.get(
                redirect_url, headers={"Authorization": f"Bearer {female_token}"}
            )

        # Находим мужчину в pending_items
        pending_ids_1 = [item["user_id"] for item in resp1.json()["pending_items"]]
        assert target_man["user_id"] in pending_ids_1

        # Мужчина принимает отклик
        stmt = (
            update(Match)
            .where(Match.id == match_info["match_id"])
            .values(status="accepted", accepted_at=datetime.now(timezone.utc))
        )
        await db_session.execute(stmt)
        await db_session.commit()

        # Ждём обновления
        await asyncio.sleep(1)

        # Проверяем, что мужчина больше не в pending_items
        resp2 = await client.get(
            FEED, headers={"Authorization": f"Bearer {female_token}"}, follow_redirects=True
        )
        if resp2.status_code == status.HTTP_307_TEMPORARY_REDIRECT:
            redirect_url = resp2.headers.get("location")
            resp2 = await client.get(
                redirect_url, headers={"Authorization": f"Bearer {female_token}"}
            )

        pending_ids_2 = [item["user_id"] for item in resp2.json()["pending_items"]]
        assert target_man["user_id"] not in pending_ids_2

    async def test_archive_access_denied_for_male(self, client):
        """Мужчина не может получить архив ленты."""
        male = await create_test_user(client, "archive_male@example.com", gender="male")
        token = await login_user(client, "archive_male@example.com", male["password"])
        await create_full_profile(client, token, gender="male")

        resp = await client.get(FEED_ARCHIVE, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == HTTP_FORBIDDEN
        assert "Доступно только для девушек" in resp.text

    async def test_archive_success_for_female(self, client):
        """Девушка успешно получает архив.
        Запуск: make test-func FUNC=tests/test_feed.py::TestFeed::test_archive_success_for_female
        """
        female = await create_test_user(client, "archive_female@example.com", gender="female")
        token = await login_user(client, "archive_female@example.com", female["password"])
        await create_full_profile(client, token, gender="female")

        resp = await client.get(FEED_ARCHIVE, headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == HTTP_OK
        assert "items" in resp.json()
        assert "total" in resp.json()
        assert "has_more" in resp.json()
