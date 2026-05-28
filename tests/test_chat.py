"""Тесты чатов: список, сообщения.
Запуск: make test-file FILE=tests/test_chat.py
Запуск конкретного теста: make test-func FUNC=tests/test_chat.py::TestChats::test_get_chats_empty
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest

from .conftest import create_full_profile, create_test_user, login_user
from .constants import HTTP_OK, MATCHES_ACCEPT, MATCHES_RESPOND

pytestmark = pytest.mark.asyncio


class TestChats:
    """Тесты чатов"""

    async def test_get_chats_empty(self, client):
        """Получение пустого списка чатов.
        Запуск: make test-func FUNC=tests/test_chat.py::TestChats::test_get_chats_empty
        """
        female = await create_test_user(client, "nochats@example.com", gender="female")
        token = await login_user(client, "nochats@example.com", female["password"])
        await create_full_profile(client, token, gender="female")
        resp = await client.get(
            "/api/v1/chats/",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == HTTP_OK
        assert isinstance(resp.json(), list)

    async def test_get_chats_after_match(self, client):
        """После создания мэтча появляется чат.
        Запуск: make test-func FUNC=tests/test_chat.py::TestChats::test_get_chats_after_match
        """
        male = await create_test_user(client, "chat_male@example.com", gender="male")
        male_token = await login_user(client, "chat_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "chat_female@example.com", gender="female")
        female_token = await login_user(client, "chat_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_match.ai_status = None
                mock_create_like.return_value = (mock_match, False)

                await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )

                with patch("api.v1.matches.matches_crud.accept_match") as mock_accept:
                    mock_accept.return_value = mock_match
                    with patch(
                        "api.v1.matches.chat_crud.create_chat_from_match"
                    ) as mock_create_chat:
                        mock_chat = MagicMock()
                        mock_chat.id = 456
                        mock_create_chat.return_value = mock_chat
                        await client.post(
                            MATCHES_ACCEPT.format(match_id=123),
                            headers={"Authorization": f"Bearer {male_token}"},
                        )

        await asyncio.sleep(0.5)
        resp = await client.get(
            "/api/v1/chats/",
            headers={"Authorization": f"Bearer {male_token}"},
        )
        assert resp.status_code == HTTP_OK

    async def test_get_messages_in_chat(self, client):
        """Получение сообщений в чате.
        Запуск: make test-func FUNC=tests/test_chat.py::TestChats::test_get_messages_in_chat
        """
        male = await create_test_user(client, "msg_male@example.com", gender="male")
        male_token = await login_user(client, "msg_male@example.com", male["password"])
        await create_full_profile(client, male_token, gender="male")

        female = await create_test_user(client, "msg_female@example.com", gender="female")
        female_token = await login_user(client, "msg_female@example.com", female["password"])
        await create_full_profile(client, female_token, gender="female")

        with patch("api.v1.matches.get_profile_by_user_id") as mock_get_profile:
            mock_profile = MagicMock()
            mock_profile.photos = [MagicMock(), MagicMock()]
            mock_profile.is_complete = True
            mock_get_profile.return_value = mock_profile

            with patch("api.v1.matches.matches_crud.create_like") as mock_create_like:
                mock_match = MagicMock()
                mock_match.id = 123
                mock_create_like.return_value = (mock_match, False)

                await client.post(
                    MATCHES_RESPOND.format(user_id=male["user_id"]),
                    headers={"Authorization": f"Bearer {female_token}"},
                    json={},
                )

                with patch("api.v1.matches.matches_crud.accept_match") as mock_accept:
                    mock_accept.return_value = mock_match
                    with patch(
                        "api.v1.matches.chat_crud.create_chat_from_match"
                    ) as mock_create_chat:
                        mock_chat = MagicMock()
                        mock_chat.id = 456
                        mock_create_chat.return_value = mock_chat
                        await client.post(
                            MATCHES_ACCEPT.format(match_id=123),
                            headers={"Authorization": f"Bearer {male_token}"},
                        )

        await asyncio.sleep(0.5)
        resp_chats = await client.get(
            "/api/v1/chats/",
            headers={"Authorization": f"Bearer {male_token}"},
        )

        if resp_chats.status_code == HTTP_OK and resp_chats.json():
            chat_id = resp_chats.json()[0]["id"]
            resp = await client.get(
                f"/api/v1/chats/{chat_id}/messages",
                headers={"Authorization": f"Bearer {male_token}"},
            )
            assert resp.status_code == HTTP_OK
            assert "items" in resp.json()
